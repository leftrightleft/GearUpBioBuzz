
package org.firstinspires.ftc.teamcode;

import static java.lang.Math.abs;

import android.util.Size;

import com.acmerobotics.dashboard.FtcDashboard;
import com.qualcomm.robotcore.eventloop.opmode.Disabled;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;
import com.qualcomm.robotcore.hardware.HardwareMap;

import org.firstinspires.ftc.robotcore.external.hardware.camera.BuiltinCameraDirection;
import org.firstinspires.ftc.robotcore.external.hardware.camera.WebcamName;
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.hardware.PoseSet;
import org.firstinspires.ftc.teamcode.org.firstinspires.ftc.teamcode.subsystems.RobotState;
import org.firstinspires.ftc.vision.VisionPortal;
import org.firstinspires.ftc.vision.apriltag.AprilTagClusterDetection;
import org.firstinspires.ftc.vision.apriltag.AprilTagDetection;
import org.firstinspires.ftc.vision.apriltag.AprilTagProcessor;
import org.firstinspires.ftc.vision.apriltag.AprilTagSingleDetection;

import java.util.List;

@TeleOp(name = "ApriltagIsLookingUp")
public class  ApriltagIsLookingUp extends LinearOpMode {

    private static final boolean USE_WEBCAM = true;

    private int TEST_EXPOSURE = 10;
    private int TEST_GAIN = 20;

    private AprilTagProcessor aprilTag;
    private VisionPortal visionPortal;
    double fx = 398.90941835;
    double fy = 399.135631;
    double cx = 610.49152201;
    double cy = 349.01652224;

    @Override
    public void runOpMode() {
        initAprilTag();
        telemetry.addLine("Camera initialized");
        telemetry.update();




        GerthaHardwareMap hw = new GerthaHardwareMap(hardwareMap);
        PoseSet poseSet = new PoseSet(true);
//        RobotState robotState = new RobotState(hw, true,false,poseSet);
//        robotState.init(poseSet.CORNER_START);

        ShooterImpl shooterImpl = new ShooterImpl(hw);
        shooterImpl.init();
        shooterImpl.setTarget(800);
        FtcDashboard.getInstance().startCameraStream(visionPortal, 30);
        waitForStart();

        while (opModeIsActive()) {
            telemetryAprilTag();

            telemetry.update();

//            shooterImpl.tickShooter();
            sleep(20);}

        if (visionPortal != null) {visionPortal.close();
        }
    }

    private void initAprilTag() {
        aprilTag = AprilTagProcessor.easyCreateWithDefaults();

        if (USE_WEBCAM) {
            visionPortal = new VisionPortal.Builder()
                    .setCamera(hardwareMap.get(WebcamName.class, "Webcam 1"))
                    .setCameraResolution(new Size(1280, 720))
                    .setStreamFormat(VisionPortal.StreamFormat.MJPEG)
                    .addProcessor(aprilTag)
                    .build();
        } else {
            visionPortal = VisionPortal.easyCreateWithDefaults(
                    BuiltinCameraDirection.BACK, aprilTag);
        }
    }


    private void telemetryAprilTag() {
        List<AprilTagDetection> currentDetections = aprilTag.getDetections();
        boolean clusterFound = false;

        for (AprilTagDetection detection : currentDetections) {
            if (detection instanceof AprilTagClusterDetection && detection.ftcPose != null) {
                clusterFound = true;

                AprilTagClusterDetection clusterDet = (AprilTagClusterDetection) detection;

                telemetry.addLine("\n==== Tag Cluster");
                telemetry.addData("Percent tags found",
                        clusterDet.percentClusterFound);

                telemetry.addLine(String.format("XYZ %.1f %.1f %.1f", detection.ftcPose.x, detection.ftcPose.y, detection.ftcPose.z));

                double roll = detection.ftcPose.roll;
                double pitch = detection.ftcPose.pitch;
                double yaw = detection.ftcPose.yaw;

                double range = detection.ftcPose.range;
                telemetry.addData("range", range);

                String clusterName = clusterDet.metadata.name;

                telemetry.addData("Cluster Name", clusterName);
                telemetry.addData("Roll", roll);
                telemetry.addData("Pitch", pitch);
                telemetry.addData("Yaw", yaw);

                boolean isAudienceCluster = clusterName.toLowerCase().contains("audience");

                boolean isScoringCluster = clusterName.toLowerCase().contains("scoring");

                boolean inverted = abs(roll) > 90;
                double correctedPitch = inverted ? -pitch : pitch;

                telemetry.addData("Inverted", inverted);
                telemetry.addData("Corrected Pitch", correctedPitch);

                if (isAudienceCluster) {
                    if (abs(roll) > 90) {
                        telemetry.addLine("scoring side up");
                    } else {
                        telemetry.addLine("audience side up");}
                } else if (isScoringCluster) {
                    if (abs(roll) > 90) {
                        telemetry.addLine("audience side up");
                    } else {
                        telemetry.addLine("scoring side up");}
                } else {
                    telemetry.addLine("Unknown cluster");}
            }
        }

        if (!clusterFound) {
            for (AprilTagDetection detection : currentDetections) { if (detection instanceof AprilTagSingleDetection) {
                AprilTagSingleDetection singleDet = (AprilTagSingleDetection) detection;

                if (singleDet.ftcPose != null) {
                    telemetry.addLine(String.format("\n==== Tag ID %d", singleDet.id));

                    double roll = singleDet.ftcPose.roll;
                    telemetry.addData("Roll", roll);

                    if (abs(roll) < 90) {
                        telemetry.addLine("audience side up");
                    } else {
                        telemetry.addLine("scoring side up");}
                }
            }
            }
        }

        if (currentDetections.isEmpty()) {
            telemetry.addLine("No AprilTags detected");}
    }
}
